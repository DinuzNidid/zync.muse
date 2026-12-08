// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;
contract MockERC20 {
    event Transfer(address indexed from, address indexed to, uint256 value);
    mapping(address=>uint256) public balanceOf; mapping(address=>mapping(address=>uint256)) public allowance;
    uint8 public decimals=18; uint256 public totalSupply;
    function mint(address a,uint256 n) external {balanceOf[a]+=n;totalSupply+=n;emit Transfer(address(0),a,n);}
    function approve(address s,uint256 n) external returns(bool){allowance[msg.sender][s]=n;return true;}
    function transfer(address t,uint256 n) external returns(bool){require(balanceOf[msg.sender]>=n,"balance");balanceOf[msg.sender]-=n;balanceOf[t]+=n;emit Transfer(msg.sender,t,n);return true;}
    function transferFrom(address f,address t,uint256 n) external returns(bool){
        require(allowance[f][msg.sender]>=n,"allowance");require(balanceOf[f]>=n,"balance");
        allowance[f][msg.sender]-=n;balanceOf[f]-=n;balanceOf[t]+=n;emit Transfer(f,t,n);return true;}
}
contract MockNoReturn {
    mapping(address=>uint256) public balanceOf; mapping(address=>mapping(address=>uint256)) public allowance;
    function mint(address a,uint256 n) external {balanceOf[a]+=n;}
    function approve(address s,uint256 n) external {allowance[msg.sender][s]=n;}
    function transferFrom(address f,address t,uint256 n) external {
        require(allowance[f][msg.sender]>=n&&balanceOf[f]>=n,"x");allowance[f][msg.sender]-=n;balanceOf[f]-=n;balanceOf[t]+=n;}
}
contract MockFalse { function transferFrom(address,address,uint256) external pure returns(bool){return false;} }
contract MockPair {
    address public token0; address public token1; uint112 r0; uint112 r1;
    constructor(address a,address b,uint112 x,uint112 y){token0=a;token1=b;r0=x;r1=y;}
    function getReserves() external view returns(uint112,uint112,uint32){return(r0,r1,uint32(block.timestamp));}
}
contract MockFactory {
    mapping(address=>mapping(address=>address)) public getPair;
    function set(address a,address b,address p) external {getPair[a][b]=p;getPair[b][a]=p;}
}
// sell-blocked token: buying from the pair works, transferring TO the pair reverts
contract MockHoney {
    event Transfer(address indexed from, address indexed to, uint256 value);
    address public pair; mapping(address=>uint256) public balanceOf; uint8 public decimals=18; uint256 public totalSupply;
    constructor(address p){pair=p;}
    function mint(address a,uint256 n) external {balanceOf[a]+=n;totalSupply+=n;emit Transfer(address(0),a,n);}
    function transfer(address t,uint256 n) external returns(bool){require(t!=pair,"trading disabled");balanceOf[msg.sender]-=n;balanceOf[t]+=n;emit Transfer(msg.sender,t,n);return true;}
    function transferFrom(address,address,uint256) external pure returns(bool){revert("trading disabled");}
}
